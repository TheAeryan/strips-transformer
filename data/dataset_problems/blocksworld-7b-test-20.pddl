

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(ontable b3)
(on b4 b5)
(on b5 b2)
(on b6 b7)
(ontable b7)
(clear b1)
(clear b3)
(clear b4)
(clear b6)
)

(:goal
(and
(on b1 b4)
(on b4 b7)
(on b5 b2)
(on b6 b3))
)
)


