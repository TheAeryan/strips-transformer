

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b2)
(on b2 b3)
(ontable b3)
(on b4 b1)
(ontable b5)
(ontable b6)
(ontable b7)
(clear b4)
(clear b5)
(clear b6)
(clear b7)
)

(:goal
(and
(on b1 b4)
(on b3 b6)
(on b4 b3)
(on b5 b1)
(on b6 b7))
)
)


